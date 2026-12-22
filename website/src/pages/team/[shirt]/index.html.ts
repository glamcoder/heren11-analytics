import { model } from '../../../lib/model';
import { redirectPage } from '../../../lib/redirect';

export const getStaticPaths = () => model.players.flatMap((p: any) =>
  p.also.map((shirt: number) => ({ params: { shirt: String(shirt) }, props: { number: p.number } })));
export const GET = ({ props }: any) => redirectPage(`/team/${props.number}/`);
